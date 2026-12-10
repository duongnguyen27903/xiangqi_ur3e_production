"""YOLO-proposal-constrained top-rim localization in locked metric coordinates.
No device or planner access. All lengths in mm. A geometric estimate, not a route approval.
"""
import cv2
import numpy as np


def project(H, points):
    p = np.asarray(points, dtype=float).reshape(-1, 2)
    q = np.c_[p, np.ones(len(p))] @ np.asarray(H, float).T
    if not np.isfinite(q).all() or np.any(abs(q[:, 2]) < 1e-10):
        raise ValueError('Invalid pixel projection')
    return q[:, :2] / q[:, 2, None]


def _brown(p, coeff, modified=False):
    x,y = np.asarray(p,float).T
    k1,k2,p1,p2,k3=coeff
    r2=x*x+y*y; f=1+r2*(k1+r2*(k2+r2*k3))
    a,b=x*f,y*f
    q,s=(a,b) if modified else (x,y)
    return np.column_stack((a+2*p1*q*s+p2*(r2+2*q*q),b+2*p2*q*s+p1*(r2+2*s*s)))


def _ideal_points(uv, K, model, coeff):
    scale=np.array([K[0,0],K[1,1]]); center=K[:2,2]
    target=(uv-center)/scale
    if model=='none': return uv.copy()
    if model=='inverse_brown_conrady':
        return _brown(target,coeff)*scale+center
    if model not in ('brown_conrady','modified_brown_conrady'):
        raise ValueError('Unsupported RGB distortion: '+model)
    # Solve the documented forward model at the four locked corners only.
    x=target.copy()
    for _ in range(30):
        e=_brown(x,coeff,model.startswith('modified'))-target
        if np.max(abs(e))<1e-10: return x*scale+center
        h=1e-6
        J=np.stack([(_brown(x+v*h,coeff,model.startswith('modified'))-
                     _brown(x-v*h,coeff,model.startswith('modified')))/(2*h) for v in np.eye(2)],axis=-1)
        x-=np.linalg.solve(J,e[...,None])[...,0]
        if not np.isfinite(x).all() or np.max(abs(x))>10: break
    raise ValueError('RGB distortion inversion failed')


def build_geometry(reg, profile, configured=None):
    """Keep the locked raw pixel map; derive only the parallel-plane correction.
    If camera intrinsics already configured, the runtime frame is undistorted.
    Otherwise use native SDK parameters to infer camera pose from locked corners.
    """
    lock=reg['image_lock']; wh=tuple(lock['image_wh']); uv=np.asarray(lock['corners'],float)
    H=np.asarray(reg['pixel_to_grid_h'],float)
    g=reg['grid_to_base_mm']; o,c,r=(np.asarray(g[k],float) for k in ('origin','col_step','row_step'))
    h=float(reg['piece_height_mm'])
    if H.shape!=(3,3) or uv.shape!=(4,2) or any(a.shape!=(3,) for a in (o,c,r)) or not np.isfinite(np.r_[H.ravel(),uv.ravel(),o,c,r,h]).all() or h<=0 or max(abs(c[2]),abs(r[2]))>1e-6:
        raise ValueError('Invalid locked horizontal board geometry')
    T=np.array([[c[0],r[0],o[0]],[c[1],r[1],o[1]],[0,0,1]],float)
    grid=np.array([[0,0],[8,0],[0,9],[8,9]],float)
    if not np.allclose(project(H,uv),grid,rtol=0,atol=1e-5): raise ValueError('Locked corner order mismatch')
    if configured is not None:
        if tuple(configured['image_wh'])!=wh: raise ValueError('Configured camera resolution mismatch')
        K=np.asarray(configured['camera_matrix'],float); model='none'; coeff=np.zeros(5)
    else:
        if profile is None or len(profile)!=8 or tuple(profile[:2])!=wh: raise ValueError('Missing/mismatched native RGB profile')
        _,_,fx,fy,cx,cy,model,coeff=profile
        K=np.array([[fx,0,cx],[0,fy,cy],[0,0,1]],float); coeff=np.asarray(coeff,float)
    if K.shape!=(3,3) or coeff.shape!=(5,) or not np.isfinite(K).all() or not np.isfinite(coeff).all() or min(K[0,0],K[1,1])<=0 or not np.allclose(K[2],[0,0,1]) or abs(K[0,1])+abs(K[1,0])>1e-8:
        raise ValueError('Invalid RGB intrinsic matrix')
    xy=project(T,grid); mid=xy.mean(0); obj=np.c_[xy-mid,np.zeros(4)]
    ideal=_ideal_points(uv,K,model,coeff)
    ok,rv,tv,*_=cv2.solvePnPGeneric(obj,ideal,K,None,flags=cv2.SOLVEPNP_IPPE)
    solutions=[]
    if ok:
        for rot,trans in zip(rv,tv):
            try:
                rot,trans=cv2.solvePnPRefineLM(obj,ideal,K,None,rot,trans)
                R=cv2.Rodrigues(rot)[0]; t=np.asarray(trans).reshape(3); C=-R.T@t
                if not np.isfinite(C).all() or C[2]<=h or np.min((obj@R.T+t)[:,2])<=0: continue
                C[:2]+=mid
                pred=cv2.projectPoints(obj,rot,trans,K,None)[0].reshape(-1,2)
                err=np.linalg.norm(pred-ideal,axis=1); rms=float(np.sqrt(np.mean(err**2)))
                if not np.isfinite(err).all(): continue
                k=h/C[2]; S=np.array([[1-k,0,k*C[0]],[0,1-k,k*C[1]],[0,0,1]],float)
                solutions.append((rms,float(err.max()),C,S))
            except (ValueError,cv2.error,np.linalg.LinAlgError): continue
    if not solutions: raise ValueError('No physical camera pose from lock')
    solutions.sort(key=lambda a:a[0]); rms,maxerr,C,S=solutions[0]
    if rms>15 or maxerr>25: raise ValueError(f'Camera pose inconsistent with lock: {rms:.2f}px RMS / {maxerr:.2f}px max')
    for alt in solutions[1:]:
        if alt[0]-rms<1 and np.max(np.linalg.norm(project(S,xy)-project(alt[3],xy),axis=1))>1:
            raise ValueError('Ambiguous camera height correction')
    M=S@T@H
    # Isometric rectification: X/Y in local orthonormal board axes, 3 px/mm.
    u=c[:2]/np.linalg.norm(c[:2]); v=np.array([-u[1],u[0]])
    if np.dot(v,r[:2])<0: v=-v
    A=np.vstack([u,v]); step=min(np.linalg.norm(c[:2]),np.linalg.norm(r[:2])); scale=3.
    if not 5<step<200: raise ValueError('Invalid board spacing')
    local=(xy-o[:2])@A.T; lo=local.min(0)-step; hi=local.max(0)+step
    L=np.eye(3); L[:2,:2]=scale*A; L[:2,2]=-scale*(A@o[:2]+lo)
    warp=L@M; size=tuple(np.ceil((hi-lo)*scale).astype(int)+1)
    if max(size)>4096 or min(size)<32: raise ValueError('Rectification size invalid')
    return dict(M=M,warp=warp,inv_warp=np.linalg.inv(warp),pix_to_xy=np.linalg.inv(L),invT=np.linalg.inv(T),inv_board_xy=np.linalg.inv(T@H),size=size,wh=wh,step=step,scale=scale,z=float(o[2]),camera_xy_mm=C[:2].tolist(),camera_height_mm=float(C[2]),reprojection_rms_px=rms,reprojection_max_px=maxerr,raw_distortion_approximation=bool(model!='none' and np.any(coeff)),piece_height_mm=h)


def _circle_fit(p):
    p=np.asarray(p,float); m=p.mean(0); q=p-m
    a=np.c_[2*q,np.ones(len(q))]; sol,_,rank,_=np.linalg.lstsq(a,(q*q).sum(1),rcond=None)
    if rank<3: raise ValueError('Degenerate rim')
    c=sol[:2]+m; r2=sol[2]+np.dot(sol[:2],sol[:2]);
    if r2<=0: raise ValueError('Invalid rim radius')
    return c,float(np.sqrt(r2))


def _radial(gray, gx, gy, seed, r, scale):
    angles=np.arange(72)*2*np.pi/72; dirs=np.column_stack((np.cos(angles),np.sin(angles)))
    c=np.asarray(seed,float); rr=float(r); shift=max(2,int(round(scale*1.7)))
    for _ in range(2):
        radii=rr+np.arange(-shift,shift+1)
        pts=c+dirs[:,None,:]*radii[None,:,None]
        x=pts[:,:,0].astype(np.float32); y=pts[:,:,1].astype(np.float32)
        ix=cv2.remap(gx,x,y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
        iy=cv2.remap(gy,x,y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)
        mag=np.hypot(ix,iy); radial=abs(ix*dirs[:,0,None]+iy*dirs[:,1,None])
        score=np.where(radial>=.70*mag,radial,0)
        # Prefer a nearby edge, not a distant character stroke.
        score*=1-.20*np.abs(radii-rr)[None,:]/max(shift,1)
        j=score.argmax(1); strength=score[np.arange(len(dirs)),j]
        keep=strength>=max(12.,float(np.percentile(strength,65))*.35)
        if keep.sum()<45: return None
        p=pts[np.arange(len(dirs)),j][keep]
        try: cc,rad=_circle_fit(p)
        except (ValueError,np.linalg.LinAlgError): return None
        residual=abs(np.linalg.norm(p-cc,axis=1)-rad)
        inlier=residual<=max(1.6,scale*.9)
        if inlier.sum()<45: return None
        c,rr=_circle_fit(p[inlier]); keep_indices=np.where(keep)[0][inlier]
        residual=abs(np.linalg.norm(p[inlier]-c,axis=1)-rr)
    coverage=len(keep_indices)/72
    quadrants=np.bincount(keep_indices//18,minlength=4)/18
    if coverage<.67 or quadrants.min()<.44 or np.sqrt(np.mean(residual**2))>scale*.8: return None
    return c,rr,coverage,float(np.sqrt(np.mean(residual**2))/scale),float(np.median(strength[keep_indices]))


def _silhouette_seeds(geom, bbox):
    """Use YOLO box + 10mm cylinder geometry to initialize rim fitting only.
    Try both annotation conventions (top-only and whole piece). No box-only output.
    """
    box=np.asarray(bbox,float); center=(box[:2]+box[2:])/2
    raw_to_xy=geom['M']; xy0=project(raw_to_xy,[center])[0]
    step=geom['step']; inv_top=np.linalg.inv(raw_to_xy)
    angles=np.arange(48)*2*np.pi/48; dirs=np.c_[np.cos(angles),np.sin(angles)]
    def bounds(q, full):
        rim=q[:2]+q[2]*dirs; pix=project(inv_top,rim)
        if full: pix=np.vstack([pix,project(geom['inv_board_xy'],rim)])
        return np.r_[pix.min(0),pix.max(0)]
    out=[]
    for full in (True,False):
        q=np.r_[xy0,step*.38]
        for _ in range(10):
            pred=bounds(q,full); residual=pred-box
            J=np.column_stack([(bounds(q+v*.1,full)-bounds(q-v*.1,full))/.2 for v in np.eye(3)])
            delta=np.linalg.lstsq(J,residual,rcond=None)[0]
            if not np.isfinite(delta).all(): break
            q-=np.clip(delta,-step*.25,step*.25); q[2]=np.clip(q[2],step*.22,step*.49)
            if np.linalg.norm(delta)<.01: break
        if np.isfinite(q).all() and np.linalg.norm(q[:2]-xy0)<step*.50:
            p=project(np.linalg.inv(geom['pix_to_xy']),[q[:2]])[0]
            for ratio in (1.,.92,.80,.70): out.append((p[0],p[1],q[2]*geom['scale']*ratio))
    return out


def refine_one(gray, geom, bbox):
    """Find a round, well-supported rim constrained by ONE YOLO proposal."""
    x1,y1,x2,y2=map(float,bbox); w,h=geom['wh']; s=geom['scale']; step=geom['step']
    if not np.isfinite([x1,y1,x2,y2]).all() or x2-x1<6 or y2-y1<6 or x1<0 or y1<0 or x2>w or y2>h: raise ValueError('Invalid YOLO bbox')
    corners=project(geom['warp'],[[x1,y1],[x2,y1],[x1,y2],[x2,y2]])
    pad=step*s*.12; lo=np.maximum(np.floor(corners.min(0)-pad).astype(int),0); hi=np.minimum(np.ceil(corners.max(0)+pad).astype(int),np.array(gray.shape[::-1]))
    crop=gray[lo[1]:hi[1],lo[0]:hi[0]]
    if min(crop.shape)<20 or max(crop.shape)>step*s*2.5: raise ValueError('YOLO proposal too small/large in metric image')
    blur=cv2.GaussianBlur(crop,(5,5),1.1); gx=cv2.Sobel(blur,cv2.CV_32F,1,0,ksize=3); gy=cv2.Sobel(blur,cv2.CV_32F,0,1,ksize=3)
    minr=int(np.ceil(step*s*.22)); maxr=int(np.floor(step*s*.49)); seeds=[]
    seeds.extend((x-lo[0],y-lo[1],rad) for x,y,rad in _silhouette_seeds(geom,bbox) if minr<=rad<=maxr)
    hc=cv2.HoughCircles(blur,cv2.HOUGH_GRADIENT,1.2,minDist=max(4,minr*.45),param1=80,param2=18,minRadius=minr,maxRadius=maxr)
    if hc is not None: seeds.extend(hc[0].tolist()[:24])
    edges=cv2.Canny(blur,35,100)
    contours,_=cv2.findContours(edges,cv2.RETR_LIST,cv2.CHAIN_APPROX_NONE)
    for q in sorted(contours,key=len,reverse=True)[:32]:
        if len(q)<20: continue
        try: (a,b),(d,e),_=cv2.fitEllipse(q)
        except cv2.error: continue
        if min(d,e)<=0 or min(d,e)/max(d,e)<.78: continue
        rad=(d+e)/4
        if minr<=rad<=maxr: seeds.append((a,b,rad))
    if not seeds: raise ValueError('No circular rim proposal')
    # Merge near-identical seeds, keep radius alternatives.
    unique=[]
    for a,b,rad in seeds:
        if not any(np.hypot(a-x,b-y)<s*.7 and abs(rad-z)<s*.7 for x,y,z in unique): unique.append((a,b,rad))
    proposals=[]; bboxmid=np.array([(x1+x2)/2,(y1+y2)/2]); bboxsize=np.array([x2-x1,y2-y1]); margin=np.maximum(3.,bboxsize*.07)
    dirs=np.c_[np.cos(np.arange(36)*2*np.pi/36),np.sin(np.arange(36)*2*np.pi/36)]
    for a,b,rad in unique[:36]:
        fit=_radial(blur,gx,gy,[a,b],rad,s)
        if fit is None: continue
        center,radius,cov,residual,strength=fit
        if not minr<=radius<=maxr or np.linalg.norm(center-[a,b])>s*2.5: continue
        p=center+lo; uv=project(geom['inv_warp'],[p])[0]
        rim=project(geom['inv_warp'],p+radius*dirs)
        inside=lambda q:np.all((q>=np.array([x1,y1])-margin)&(q<=np.array([x2,y2])+margin),axis=-1)
        if not inside(uv) or np.mean(inside(rim))<.88 or np.any(abs(uv-bboxmid)>bboxsize*.38): continue
        xy=project(geom['pix_to_xy'],[p])[0]; prior=float(np.linalg.norm((uv-bboxmid)/bboxsize))
        # An actual outer rim predicts the YOLO silhouette in the original
        # image. Inner decoration cannot win on gradient sharpness alone.
        rim_xy=project(geom['pix_to_xy'],p+radius*dirs)
        bottom=project(geom['inv_board_xy'],rim_xy)
        boxlo=np.array([x1,y1]); boxhi=np.array([x2,y2])
        def iou(points):
            a,b=points.min(0),points.max(0)
            inter=np.prod(np.maximum(0,np.minimum(b,boxhi)-np.maximum(a,boxlo)))
            return float(inter/max(1.,np.prod(b-a)+np.prod(bboxsize)-inter))
        overlap=max(iou(rim),iou(np.vstack([rim,bottom])))
        if overlap<.50: continue
        quality=cov-.55*residual-.18*prior+.06*min(strength/140.,1)+.70*overlap
        proposals.append((quality,xy,uv,radius/s,cov,residual,overlap))
    if not proposals: raise ValueError('No reliable top rim in YOLO bbox')
    proposals.sort(key=lambda p:p[0],reverse=True)
    # Prefer a larger physical rim over a printed inner circle, provided its
    # angular support and residual are comparably strong. Different-center
    # alternatives cannot silently win simply because they are larger.
    strongest=proposals[0]
    credible=[p for p in proposals if strongest[0]-p[0]<=.05 and p[4]>=.72
              and np.linalg.norm(p[1]-strongest[1])<=.7 and p[5]<=strongest[5]+.20]
    best=max(credible,key=lambda p:p[3]) if credible else strongest
    for alt in proposals:
        if alt is strongest: continue
        if strongest[0]-alt[0]<.07 and np.linalg.norm(strongest[1]-alt[1])>1.8: raise ValueError('Competing rim centers in YOLO bbox')
    _,xy,uv,r,cov,res,overlap=best
    return dict(xy=xy,uv=uv,radius_mm=r,edge_coverage=cov,fit_rms_mm=res,silhouette_iou=overlap)



def cell_for(grid):
    """Nearest physical lattice point; do not assign outside baseline radius."""
    c,r=map(float,grid); rr,cc=int(round(r)),int(round(c))
    if 0<=rr<10 and 0<=cc<9 and np.hypot(r-rr,c-cc)<=.5:
        return f'{chr(65+rr)}{cc}'
    return None


def onnx_occupied(board):
    if not isinstance(board,list) or len(board)!=10 or any(not isinstance(r,list) or len(r)!=9 for r in board):
        raise ValueError('ONNX chưa trả đủ 90 ô.')
    valid={f'{s}_{p}' for s in 'rb' for p in 'kanbrcp'}
    out={}
    for r,row in enumerate(board):
        for c,p in enumerate(row):
            if p is None: continue
            if not isinstance(p,str) or p not in valid: raise ValueError('ONNX còn ô chưa xác định.')
            out[f'{chr(65+r)}{c}']=p
    return out


def localize(frame, detections, reg, occupied, source, geom=None):
    """ONNX owns cell occupancy and piece code. YOLO owns observed position.
    Optional rim refinement of source and nearby proposals only. No invented
    coordinates. Keep baseline measured bbox projection if helper abstains.
    """
    H=np.asarray(reg['pixel_to_grid_h'],float)
    g=reg['grid_to_base_mm']; o,c,r=(np.asarray(g[k],float) for k in ('origin','col_step','row_step'))
    T=np.array([[c[0],r[0],o[0]],[c[1],r[1],o[1]],[0,0,1]],float)
    wh=tuple(reg['image_lock']['image_wh']); w,h=wh
    if frame.shape!=(h,w,3): raise ValueError('Frame resolution differs from lock')
    if H.shape!=(3,3) or not np.isfinite(H).all() or not np.isfinite(T).all(): raise ValueError('Invalid locked geometry')
    step=min(np.linalg.norm(c[:2]),np.linalg.norm(r[:2]))
    if not np.isfinite(step) or step<=0: raise ValueError('Invalid board spacing')
    source_grid=np.array([int(source[1]),ord(source[0])-65],float)
    result=[]; unassigned=[]; conflicts=set(); rectified=None; warp_error=None
    for d in detections:
        item={'yolo_piece':d.piece_code,'class':d.class_name,'confidence':float(d.confidence),
              'yolo_bbox_xyxy':list(d.bbox_xyxy),'yolo_pixel_uv':list(d.center_uv),'motion_authorized':False}
        try:
            box=np.asarray(d.bbox_xyxy,float); uv=np.asarray(d.center_uv,float)
            if (box.shape!=(4,) or uv.shape!=(2,) or not np.isfinite(np.r_[box,uv]).all()
                or not (0<=box[0]<box[2]<=w and 0<=box[1]<box[3]<=h)
                or min(box[2:]-box[:2])<6 or not np.allclose(uv,(box[:2]+box[2:])/2,atol=.01,rtol=0)):
                raise ValueError('Invalid YOLO bbox')
            raw_grid=project(H,[uv])[0]; raw_xy=project(T,[raw_grid])[0]
        except (ValueError,TypeError,OverflowError,cv2.error,np.linalg.LinAlgError) as exc:
            item['reason']=str(exc); unassigned.append(item); continue
        raw_cell=cell_for(raw_grid)
        cell=raw_cell if raw_cell in occupied else None
        item.update(raw_cell=raw_cell, raw_grid_col_row=raw_grid.tolist(),raw_reference_xy_mm=raw_xy.tolist())
        # Refine only the requested physical source and nearby proposals that
        # might resolve to it. ONNX never gains occupancy from these proposals.
        chosen_uv,chosen_grid,chosen_xy=uv,raw_grid,raw_xy
        method='yolo_bbox_registered_plane'; reason='not_source'
        nearby=source in occupied and np.linalg.norm(raw_grid-source_grid)<=.85
        if nearby and geom is not None:
            try:
                if rectified is None:
                    if warp_error: raise ValueError(warp_error)
                    try:
                        rectified=cv2.warpPerspective(cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY),geom['warp'],geom['size'],flags=cv2.INTER_LINEAR)
                    except cv2.error as exc:
                        warp_error=str(exc); raise
                fit=refine_one(rectified,geom,box)
                xy=np.asarray(fit.pop('xy'),float); fitted_uv=np.asarray(fit.pop('uv'),float)
                grid=project(geom['invT'],[xy])[0]; fitted_cell=cell_for(grid)
                shift=float(np.linalg.norm(xy-raw_xy))
                item['rim']={**fit,'refined_cell':fitted_cell,'shift_mm':shift}
                # If both estimates identify different occupied cells the
                # physical association is uncertain; don't silently choose one.
                if cell is not None and fitted_cell in occupied and fitted_cell!=cell:
                    conflicts.update((cell,fitted_cell)); item['reason']='YOLO and rim disagree between occupied cells'
                    unassigned.append(item); continue
                if fitted_cell==source and cell in (None,source) and shift<=.40*step:
                    cell=source; chosen_uv,chosen_grid,chosen_xy=fitted_uv,grid,xy
                    method='yolo_rim_height_corrected'; reason='accepted'
                else:
                    reason='rim outside source association or correction bound'
            except (ValueError,TypeError,OverflowError,cv2.error,np.linalg.LinAlgError) as exc:
                reason=str(exc)
        elif nearby:
            reason='rim geometry unavailable'
        item.update(center_method=method, refinement_status=reason)
        if cell is None:
            item['reason']='YOLO location not uniquely associated with an ONNX occupied cell'; unassigned.append(item); continue
        # Z remains the nominal reference. ONNX, not YOLO label, decides piece.
        item.update(cell=cell,piece=occupied[cell],pixel_uv=chosen_uv.tolist(),
                    grid_col_row=chosen_grid.tolist(), reference_xyz_mm=[float(chosen_xy[0]),float(chosen_xy[1]),float(o[2]+chosen_grid[0]*c[2]+chosen_grid[1]*r[2])])
        result.append(item)
    counts={k:sum(x['cell']==k for x in result) for k in {x['cell'] for x in result}}
    for item in result: item['ambiguous']=counts[item['cell']]>1 or item['cell'] in conflicts
    return result,unassigned,sorted(conflicts)
